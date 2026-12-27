---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: authored-states-and-asset-guards-01MAPJKZ
mission_id: 01MAPJKZB214Z9QNQND5MAZMGB
generated_at: '2026-12-27T21:07:56.598694+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/spec.md
    sha256: a4afb405df7103655069454ebd248a96cda4f4ee0a319eda66fc8134e7699e9f
  plan.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/plan.md
    sha256: aec0fac1297a4fc160ab44607e8a48d79a2d670ee2aa2d131004473063b8b6fa
  tasks.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/tasks.md
    sha256: 57d0771933b25bba74cb27617bee09c6a5935b71c8935a55fc103c89976bd4fe
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: ready
issue_counts:
  medium: 2
  high: 0
  critical: 0
  low: 7
  info: 0
findings:
- id: C1
  severity: low
  category: charter
  summary: WP14 (approved) amended the charter, AGENTS.md and ADR 2026-10-29-1 for services-only status before the Events 13 full-cut ruling; the base ADR still describes the Python spec-kitty-events package and the service-v* line, and the charter's External Contract Packages text the Python package. WP12 T102 drafts the reconciliation with Wayfinder 612f2bf and Events ADR-0011; the charter wording needs the Operator's confirmation before it lands.
- id: S1
  severity: low
  category: style
  summary: WP prompts are below the 200-line target; they are dense rather than thin.
- id: A1
  severity: low
  category: governance-departure
  summary: "WP17: authority never blocks for now (DM 01MARP9T6N420K2ANDKEMJ41ED), transitional departure from ADR-0097 d5 / Keystone D7; force does not bypass authority (DM 01MARP9XKE14B02Z3YSTZFY29G). Under Events 13 a step's role authority is enforced and shown but not recorded on Mission rows, which carry no authority member (DM 01MARNM05 fallback)."
- id: O2
  severity: low
  category: ownership
  summary: Out-of-map edits are planned into files of approved WPs (WP01 row factory, WP04 transitions.py, WP09 lifecycle_definition.py, WP14 governance docs, WP18 index_fold.py) and of WP05 (pyproject, uv.lock by WP08 and WP13); dependencies serialise every one.
- id: R1
  severity: low
  category: sequencing
  summary: "Option C re-plan (DM 01MASP5FVGR4QYDJE07CQVRAE1): WP05 (clients, launchers, seams) -> WP06 (atomic work-package ledger cut-over, XL) -> WP15 (Mission rows) -> WP07 (refusal, guards, repair) -> WP08 (no Events package) -> WP09 -> WP10 -> WP12/WP13; gate Events v13.0.0-rc.N, final pins WP13 T103 after v13.0.0; no circular release dependency. Nothing is released on Events' side yet."
- id: D1
  severity: low
  category: pending-decision
  summary: 'Two Core-owner decisions, confirmed 26 Dec: section 9 item 10 (retire the row-set guards; one registration-removal migration; commit_introducing_status_event is now deleted rather than re-pointed, after the guarantee review) and item 16 (keep the hand-written stdlib launch client). Plus one application of the one-code ruling: LEDGER_UNPARSEABLE -> STATUS_LEDGER_UNPARSEABLE. WP07 T097 stops before deleting a guard if item 10 is not confirmed.'
- id: X1
  severity: medium
  category: size
  summary: "WP06 is XL (about 116 fold call sites, 90 test files) and the guarantee review adds T104 to T106 to it: writes and reads move together because Core keeps no reducer, and the retirements land in the same cut-over so no retired walker is re-sourced first. A split would leave a lane red. Mitigated by WP05's real-service harness, behaviour-preserving test repairs, and deleting rather than porting retired mechanisms."
- id: G3
  severity: low
  category: approved-work-correction
  summary: Approved WP18's tests/decisions/test_reopen_pair_in_core.py asserts force bridges the missing done -> planned edge; corrected in WP06 T104 (not on lane-r), with two S1 tests. WP17's 'force does not bypass authority' and WP04's guard bridging on declared edges stay valid; WP11's forced-rollback notice applies only to declared edges, as built.
- id: E1
  severity: medium
  category: external-dependency
  summary: "Q1 resolved: the Operator ruled 'Keep as an authorised annotation' (DM 01MASX80TY8X3N49VD3BSHH2XX). The canceled-superseded attestation is re-recorded as an annotation on the canceled Work Package, on operator authority with a reason, read from the served history (WP06 T105 step 7). The Events 13 interface proposal (1b457fd4) accepts an annotation on a terminal Work Package but has no member to carry it: AnnotationDelta is closed, its only open member is the review slot, and policy_metadata and authority are transition-only. Raised as an Events dependency in plan C-001 and WP06; not yet raised with Events."
---

## Specification Analysis Report (re-run after the Operator's ruling "Keep as an authorised annotation", DM 01MASX80TY8X3N49VD3BSHH2XX, 26 Dec 2026; earlier: re-run after the Operator's rulings "Both, keep attribution", DM 01MASV9YAKVJ52D6WBXNSCMFQV, and "terminal means terminal", DM 01MASVE6ABTG14NRCDNFDK1V94, 26 Dec 2026; earlier: re-run after the Operator's rulings on G1 and G2, 26 Dec 2026, DMs 01MASTTDMKW2N6WMJKJYDT6YP7, 01MASTTH4ZTWK1D8WMW98P6M1H, 01MASTTMMYDYFRQFSMWGHN0QE3, and the Core owner's confirmation of planner applications (b) and (c) and the idempotency rule; earlier: re-run after the guarantee review, Operator rulings 26 Dec 2026, DMs 01MASSAXYSRYH01CRHPMT1Q9T5, 01MASSBTG68SMCEZDNRXAV42TP, 01MASSCCSRCQKT99VHETGTQFJZ, 01MASSCKJV0A08JZZH0FJP28R1, 01MASSD87T65KYFAC7CHP35E02, 01MASSDEFA844XX33R5JWQA7AR, 01MASSDN0Q7VZ1BD3S90NTC0B6; earlier runs: after the Events 13 full-cut re-plan, Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1; re-recorded after the 26 Dec amendments: WP16, WP17, FR-016 to FR-019, the authority record folded into WP05; then the rulings "Never block for now" and "Force doesn't bypass"; then the Events 13 readiness amendment: WP18, FR-020, the meta.json marker, #434; then the separation rule (DM 01MASHG67RP3Y482Z5EJ4J2HHD) and the one-code design that retires the marker (DM 01MASHVV1J2M2XNFXT3SX6YT70))

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| C1 | Charter | LOW | WP14 (approved); ADR 2026-10-29-1; charter External Contract Packages; WP12 T102 | WP14's amendment predates the full cut; the base ADR and charter still name the Python package and the service-v* line. | WP12 T102 drafts the reconciliation (Wayfinder 612f2bf, Events ADR-0011); the Operator confirms the charter wording. |
| S1 | Style | LOW | tasks/WP*.md | Prompts are below the size target. | None. |
| A1 | Governance departure | LOW | FR-017 to FR-019; WP17; WP15 | Authority never blocks for now; Mission rows carry no authority member under Events 13. | Retire the departure with the first real resolver; WP12 states the Mission-row gap. |
| O2 | Ownership | LOW | WP06, WP07, WP08, WP12, WP13 out-of-map lists | Edits to files of approved WPs and of WP05. | Serialised by dependencies; each edit recorded in the WP history. |
| R1 | Sequencing | LOW | tasks.md; WP05 to WP15 | Re-planned order and the release sequence (rc, integrate, final, final pins). | Start WP05 when an Events rc carries the complete interface. |
| D1 | Pending decision | LOW | plan "Core-owner decisions"; WP05 T092; WP07 T036, T097; FR-004 | Items 10 and 16 and the unparseable-ledger code await the Core owner's confirmation. | Confirm before WP05 T092 and WP07 T097 run. |
| X1 | Size | MEDIUM | WP06 (T104 to T106 added) | XL atomic cut-over, now also carrying the guarantee review's retirements and the re-keyed invariant. | Accept; delete retired mechanisms instead of re-sourcing them; the real-service harness (WP05 T091) carries the rest. |
| E1 | External dependency | MEDIUM | plan C-001 and "Guarantee review"; WP06 external gate and T105 step 7; data-model.md Annotation; contracts/cli.md | Resolved 26 Dec: Events accepted optional `policy_metadata` and `authority` on `AnnotationRow` into 13.0.0 (Events FR-003, WP03 T080). Severity kept for tracking until the rc ships it. | Events adds both to annotations in the C-001 rc; until then WP06 refuses the flag by name, offers it in no remedy, records it for WP12 and asks before T105 closes. |
| G3 | Approved-work correction | LOW | WP18 (approved, lane-r) `tests/decisions/test_reopen_pair_in_core.py`; S1 legality and withdrawal tests | They assert force bridges a missing edge. | Corrected in WP06 T104, not on the lane. |

Resolved in this run:
- **Q1, the canceled-superseded attestation** (Operator, first-hand via AskUserQuestion, "Keep as an authorised annotation", DM 01MASX80TY8X3N49VD3BSHH2XX): kept, recorded as an annotation on the canceled Work Package rather than a forced `canceled -> canceled` transition (which stays refused); admitted only on operator authority (WP17's resolver port, asserted for now) with a required reason; `consolidate` reads it from the served history; it lifts only the attribution-evidence refusals, never a FAIL or unreadable history, scoped to the `lane_head` it stamps. Applied to spec (scope, FR-021), plan (decision log, guarantee review, C-001), research, contracts/cli.md, data-model.md, tasks.md, WP06 (external gate, T104 step 3, T105 step 7 with tests) and WP12 T058. The Events-interface gap it exposes is E1.

Resolved in the previous run:
- **Canceled refusal scope** (Operator, "Both, keep attribution", DM 01MASV9YAKVJ52D6WBXNSCMFQV): the conflict between "Reduce to acceptance coverage" (DM 01MASSD87T65KYFAC7CHP35E02, now superseded entirely) and "Keep the canceled refusal" (DM 01MASTTDMKW2N6WMJKJYDT6YP7, widened to shared lanes) is settled. A canceled Work Package's content is refused even inside an accepted tip, through a fully canceled dependency lane and on a shared lane; `wp_attribution`, `line_attribution`, `Divergence.canceled_content`, the mixed-lane refusals and the closed world for mixed lanes are kept, re-keyed off state names, reading the served history (FR-021, FR-024; plan; research R-12; contracts; data-model; WP06 T105 step 7, T106 step 3 with tests on a canceled state not named `canceled` and on a shared lane; WP12 break statement removed; WP13 shared-lane journey). Issue matrix: #5046, #6309, #5569, #5613 in-mission (WP06). The canceled-superseded attestation was left open (Q1, since resolved).
- **Terminal reopen** (Operator, "terminal means terminal, a reopen can go from "accepted" to planned if there is good reason to, and on operator authority", DM 01MASVE6ABTG14NRCDNFDK1V94, narrowing DM 01MASTTMMYDYFRQFSMWGHN0QE3): `done` and `canceled` are terminal, no move leaves them; the only reopen is an authored `approved -> planned` on operator authority with a reason. Open Packs #531 carries it beside the withdrawal edge (184c4c2c). Applied to FR-009, the edge cases, plan, research, contracts, data-model, WP06 T104, WP12 T058, WP13 T063 and the #531 matrix row.

Resolved in an earlier run:
- **G1 (planner applications of the guarantee review):** (a) confirmed by the Operator, "Yes, refuse by name" (DM 01MASTTH4ZTWK1D8WMW98P6M1H): accepting edges are the edges into the state the `land`-carrying edge leaves, and a lifecycle without `land` refuses `ACCEPTANCE_NOT_DECLARED`; (b) the execution grant as the claim unit and (c) the no-implementation attestation on the accepting move confirmed by the Core owner; (d) reversed by the Operator, "Keep the canceled refusal" (DM 01MASTTDMKW2N6WMJKJYDT6YP7): `CANCELED_REACHABLE_VIA_DEPENDENCY` is kept narrowly, re-keyed onto the definition's canceled outcome, without porting line attribution (WP06 T105 step 7, T106 step 3); (since widened to shared lanes, with the attribution kept: DM 01MASV9YAKVJ52D6WBXNSCMFQV); WP12's break statement for it is removed. Issue matrix: #5569 and #5613 in-mission (WP06).
- **G2 (S1 escape routes):** the Operator ruled "Author them in Open Packs" (DM 01MASTTMMYDYFRQFSMWGHN0QE3, since narrowed by DM 01MASVE6ABTG14NRCDNFDK1V94 to the withdrawal and the reopen from `approved`): edges authored within Open Packs #531's scope, with authority where they are overrides; until they ship these moves are refused (FR-009; WP06 T104, WP12 T058, WP13 T063). The #531 matrix row records it.
- **Idempotency (Core owner, after the Events spike):** one `Idempotency-Key` per logical write on every generated-client write call, with a retry test covering a lost response and a prefix append (WP05 T029, T091; WP06 T026); the clients and services are pinned at the same 13.x version (WP05 T023, WP13 T103).

Resolved in earlier runs (the Option C re-plan supersedes the Events-13-specific parts of R1, A3 and I1: EVENTS_12_LOG no longer exists, the pin bump is no longer a Python package bump):
- **C1 and C2:** WP14 amends the charter, the ADR and AGENTS.md. The Operator approved the wording, and the Events WPs depend on WP14.
- **I1:** `contracts/status-row.md` now describes reads and writes through the service clients.
- **I2:** plan IC-02 now states C-008.
- **I3:** research R-3 now says the anomalies are served by the read service.
- **G1:** every WP runs the specimen matrix before `for_review` and records the result.
- **O1:** WP05 depends on WP04.
- **A1 (former ambiguity):** settled by the Operator's "Never block for now" ruling; the implementer no longer has to stop and ask about provider-unavailable versus D7.
- **A2:** settled by the Operator's separation rule (DM 01MASHG67RP3Y482Z5EJ4J2HHD): independent when the roles differ and the profile or the tool differs; a role difference alone never separates (FR-020, WP06 T032).
- **A3:** resolved by retiring the `meta.json` marker. Operator ruling "Adopt one-code design" (26 Dec 2026, DM 01MASHVV1J2M2XNFXT3SX6YT70, superseding 01MASGBXV8RNGBYRT2MYCZR486), after a design-and-intent alignment squad (architect-alphonso, analyst-annie, reviewer-renata as the opposed lens) converged independently: Core refuses a Mission the Events services hold no ledger for, or one answered `EVENTS_12_LOG` / `ledger: events_12`, with one code, `MISSION_LEDGER_NOT_FOUND`, before any read or write, naming both routes. Only `agent mission create` starts a ledger, and a `404` never reads as empty. A Mission re-logged by hand (Events' guidance) has a ledger and simply reads, so the question of how it gets a marker is gone. T088 and `MISSION_CLOSED_EVENTS_12` / `MISSION_LEDGER_MISSING` are removed; WP07 depends on WP15 so the refusal lands with or after the create-time write.

**Coverage:** every FR, NFR and SC maps to at least one task (FR-001: WP05, WP06, WP14, WP15; FR-002: WP06; FR-009: WP06 T104, WP13, WP18; FR-024: WP06 T106, WP12, WP13; FR-025: WP06 T032/T106, WP12, WP13; FR-003, SC-004: WP08, WP18; FR-004: WP06, WP07, WP15; FR-010: WP05, WP08, WP12, WP13; FR-016: WP16; FR-017, FR-018, SC-006: WP17; FR-019: WP06 T085, WP15; FR-020: WP06, WP12; FR-021: WP06, WP15; FR-022: WP06, WP12, WP15; FR-023: WP07, WP12; C-010: WP05 to WP08, WP12, WP15). 25 functional and non-functional requirements, 103 tasks, 18 WPs. No unmapped tasks.

**Metrics:**
- Total requirements: 25
- Total tasks: 103
- Coverage: 100%
- Ambiguity count: 0 (Q1 resolved by DM 01MASX80TY8X3N49VD3BSHH2XX; G1 resolved)
- Duplication count: 0
- Critical issues: 0

### Next Actions

WP01, WP02, WP03, WP04, WP11, WP14, WP16, WP17 and WP18 are approved. G1 and G2 are resolved; the two S1 escape routes (withdrawal, reopen `approved -> planned`) wait on Open Packs #531 and are refused until a pinned definition carries them; `done` and `canceled` are never left. Q1 is resolved; its record route waits on Events adding an open object and `authority` to annotations in the C-001 rc (E1), to be raised with Events. The Core owner confirms D1 (items 10, 16 and the unparseable code). WP05 starts when Events publishes a v13.0.0-rc.N with the complete interface; WP13 T103 follows Events' v13.0.0 tag.
