---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: authored-states-and-asset-guards-01MAPJKZ
mission_id: 01MAPJKZB214Z9QNQND5MAZMGB
generated_at: '2026-12-26T17:39:44.869796+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/spec.md
    sha256: bbb70cdb2e5b6255943d7950e82508fa20936ca96f47fa9c822263cb69547527
  plan.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/plan.md
    sha256: 94210ee6eccf63206afcfa9fc28141c77896efe4d6a1a0ab332bba9d8951fae6
  tasks.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/tasks.md
    sha256: 52966483337f324387b1dd6dbcce9a977f9986594ac7e6603e0199f218e14343
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: ready
issue_counts:
  critical: 0
  low: 7
  high: 0
  medium: 0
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
  summary: "Two Core-owner decisions pending confirmation: section 9 item 10 (retire the row-set guards, re-point commit_introducing_status_event to the claim's lane_head; one registration-removal migration) and item 16 (keep the hand-written stdlib launch client). Plus one application of the one-code ruling: LEDGER_UNPARSEABLE -> STATUS_LEDGER_UNPARSEABLE. WP07 T097 stops before deleting a guard if item 10 is not confirmed."
- id: X1
  severity: low
  category: size
  summary: "WP06 is XL (about 116 fold call sites, 90 test files): writes and reads move together because Core keeps no reducer; a split would leave a lane red. Mitigated by WP05's real-service harness and behaviour-preserving test repairs."
---

## Specification Analysis Report (re-run after the Events 13 full-cut re-plan, Option C, DM 01MASP5FVGR4QYDJE07CQVRAE1; earlier runs: re-recorded after the 26 Dec amendments: WP16, WP17, FR-016 to FR-019, the authority record folded into WP05; then the rulings "Never block for now" and "Force doesn't bypass"; then the Events 13 readiness amendment: WP18, FR-020, the meta.json marker, #434; then the separation rule (DM 01MASHG67RP3Y482Z5EJ4J2HHD) and the one-code design that retires the marker (DM 01MASHVV1J2M2XNFXT3SX6YT70))

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| C1 | Charter | LOW | WP14 (approved); ADR 2026-10-29-1; charter External Contract Packages; WP12 T102 | WP14's amendment predates the full cut; the base ADR and charter still name the Python package and the service-v* line. | WP12 T102 drafts the reconciliation (Wayfinder 612f2bf, Events ADR-0011); the Operator confirms the charter wording. |
| S1 | Style | LOW | tasks/WP*.md | Prompts are below the size target. | None. |
| A1 | Governance departure | LOW | FR-017 to FR-019; WP17; WP15 | Authority never blocks for now; Mission rows carry no authority member under Events 13. | Retire the departure with the first real resolver; WP12 states the Mission-row gap. |
| O2 | Ownership | LOW | WP06, WP07, WP08, WP12, WP13 out-of-map lists | Edits to files of approved WPs and of WP05. | Serialised by dependencies; each edit recorded in the WP history. |
| R1 | Sequencing | LOW | tasks.md; WP05 to WP15 | Re-planned order and the release sequence (rc, integrate, final, final pins). | Start WP05 when an Events rc carries the complete interface. |
| D1 | Pending decision | LOW | plan "Core-owner decisions"; WP05 T092; WP07 T036, T097; FR-004 | Items 10 and 16 and the unparseable-ledger code await the Core owner's confirmation. | Confirm before WP05 T092 and WP07 T097 run. |
| X1 | Size | LOW | WP06 | XL atomic cut-over. | Accept; the real-service harness (WP05 T091) carries it. |

Resolved since the first run (the Option C re-plan supersedes the Events-13-specific parts of R1, A3 and I1: EVENTS_12_LOG no longer exists, the pin bump is no longer a Python package bump):
- **C1 and C2:** WP14 amends the charter, the ADR and AGENTS.md. The Operator approved the wording, and the Events WPs depend on WP14.
- **I1:** `contracts/status-row.md` now describes reads and writes through the service clients.
- **I2:** plan IC-02 now states C-008.
- **I3:** research R-3 now says the anomalies are served by the read service.
- **G1:** every WP runs the specimen matrix before `for_review` and records the result.
- **O1:** WP05 depends on WP04.
- **A1 (former ambiguity):** settled by the Operator's "Never block for now" ruling; the implementer no longer has to stop and ask about provider-unavailable versus D7.
- **A2:** settled by the Operator's separation rule (DM 01MASHG67RP3Y482Z5EJ4J2HHD): independent when the roles differ and the profile or the tool differs; a role difference alone never separates (FR-020, WP06 T032).
- **A3:** resolved by retiring the `meta.json` marker. Operator ruling "Adopt one-code design" (26 Dec 2026, DM 01MASHVV1J2M2XNFXT3SX6YT70, superseding 01MASGBXV8RNGBYRT2MYCZR486), after a design-and-intent alignment squad (architect-alphonso, analyst-annie, reviewer-renata as the opposed lens) converged independently: Core refuses a Mission the Events services hold no ledger for, or one answered `EVENTS_12_LOG` / `ledger: events_12`, with one code, `MISSION_LEDGER_NOT_FOUND`, before any read or write, naming both routes. Only `agent mission create` starts a ledger, and a `404` never reads as empty. A Mission re-logged by hand (Events' guidance) has a ledger and simply reads, so the question of how it gets a marker is gone. T088 and `MISSION_CLOSED_EVENTS_12` / `MISSION_LEDGER_MISSING` are removed; WP07 depends on WP15 so the refusal lands with or after the create-time write.

**Coverage:** every FR, NFR and SC maps to at least one task (FR-001: WP05, WP06, WP14, WP15; FR-002: WP06; FR-003, SC-004: WP08, WP18; FR-004: WP06, WP07, WP15; FR-010: WP05, WP08, WP12, WP13; FR-016: WP16; FR-017, FR-018, SC-006: WP17; FR-019: WP06 T085, WP15; FR-020: WP06, WP12; FR-021: WP06, WP15; FR-022: WP06, WP12, WP15; FR-023: WP07, WP12; C-010: WP05 to WP08, WP12, WP15). 23 functional and non-functional requirements, 100 tasks, 18 WPs. No unmapped tasks.

**Metrics:**
- Total requirements: 23
- Total tasks: 100
- Coverage: 100%
- Ambiguity count: 0 (two decisions pending confirmation are recorded as D1, with their defaults written into the plan)
- Duplication count: 0
- Critical issues: 0

### Next Actions

WP01, WP02, WP03, WP04, WP11, WP14, WP16, WP17 and WP18 are approved. The Core owner confirms D1 (items 10, 16 and the unparseable code). WP05 starts when Events publishes a v13.0.0-rc.N with the complete interface; WP13 T103 follows Events' v13.0.0 tag.
